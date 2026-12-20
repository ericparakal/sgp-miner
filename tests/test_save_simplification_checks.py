# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Checks of the simplified save routes (no compiled engine is loaded: the package's own Python code runs with the
faithful stand-in `_sgpminer` of test_python_boundary, whose writers write real documents).

- The path: converted once at step 0 (os.fspath; a str subclass by its stored text); bytes, objects that are not paths,
  a NUL character and a last part that is empty, '.' or '..' are refused before anything is read or made; the parent is
  the path's own parent text, resolved by the kernel (a symbolic link followed by '..' is followed as the system does).
- One gzip rule on the path's file-system bytes, on every route.
- save_result_streaming accepts only the graph contract 'GC1'; build_document keeps the caller's text.
- Negative counts are refused at step 3 on the memory-saving routes with the existing range texts.
- A given objects or object_universe on a result save is compared with the record's selection.
- Identity rule V: a pattern id that is not text, and a present run token whose parts cannot be read, are not valid.
- The compiled saves: one hash read-back on the predictable routes (every refusal names 'content'; trailing data is never
  accumulated; the envelope prefix is built in code); the staged entry is opened once without blocking and must be a
  regular file; only the verified inode is published; the exclusive routes are descriptor-only.
- Concept sets with intents: the request comparison compares kinds (true is not 1) and checks description within
  intent; the authoritative loader (here the stand-in with the engine loader's own checks) checks the format.
- The derived pattern id is stored in the request, and the compiled writer is given every setting it reads."""
import errno, gzip, hashlib, json, os, shutil, signal, socket, sys, tempfile, tracemalloc, unittest, warnings
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(PKG, "lib")]
import test_python_boundary as PB  # noqa: E402
from object_id_oracle import object_stable_id_fallback  # noqa: E402  (test oracle, Pass B step 5)
import standin_engine_writer as W  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402  (its fixtures: graphs, mined, pattern, SETTINGS, texts)
setUpModule, tearDownModule = PB.module_isolation()

SETTINGS = DV.SETTINGS
T_PATH = "the path must be text or a path-like object naming a file"
T_GC = "graph_contract must be 'GC1', the only graph contract of this engine"
BAD_ID = DV.BAD_ID
READBACK = DV.READBACK
SELECTION = "a setting differs from the run's setting: 'objects' or 'object_universe'"
RUN_UNKNOWN = "the run's setting 'label_scheme' cannot be read from the result's record"
RANGE = {"objects": "'objects' must be from 0 to 18446744073709551615",
         "min_support": "'min_support' must be from 1 to 18446744073709551615",
         "delta_threshold": "'delta_threshold' must be from 0 to 18446744073709551615"}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def envelope_prefix(content):
    """The text that opens a saved file whose content hash is `content` (content_sha256 sorts first): '{', the member, ','."""
    return b'{"content_sha256":"' + content.encode("ascii") + b'",'


LEFT_AFTER = "{} was published; {} was left in place ({}); remove it when no save is running"   # _publish.LEFT_AFTER
LEFT_WHY = ("not confirmed as this save's", "it could not be removed: Is a directory")
NOT_REMOVED = "a private staging file or folder could not be removed"                               # _publish's note


def stat_is_regular(path):
    import stat
    return stat.S_ISREG(os.lstat(path).st_mode)


def rehash(s, text):
    """`text` with its content_sha256 member made consistent with the rest (the loaders' domain: '{' + the rest)."""
    size = len(envelope_prefix("0" * 64))
    return envelope_prefix(hashlib.sha256(b"{" + text[size:]).hexdigest()) + text[size:]


class Case(PB.Base):
    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_concept_incidence"] = lambda descs, hosts: [
            [int(all(DV.contains(p, h) for p in d)) for d in descs] for h in hosts]
        # the concept-set loader a saved concept set with intents is checked by: the engine loader's own three checks
        self.e.FAITHFUL["fca_load_concept_set"] = lambda path: W.fca_load_concept_set(path, self.e.Error)
        self.writer_save = self.e.FAITHFUL["save_result"]
        self.concept_save = self.e.FAITHFUL["fca_save_concept_set"]
        import streaming_interchange
        import sgp_miner_api
        import result_writer
        self.si, self.api, self.rw = streaming_interchange, sgp_miner_api, result_writer

    def tearDown(self):
        self.e.FAITHFUL["save_result"] = self.writer_save
        self.e.FAITHFUL["fca_save_concept_set"] = self.concept_save
        super().tearDown()

    def stand_in(self):
        return mock.patch.dict(sys.modules, {"sgpminer": self.s})

    def routes(self, result=None):
        """(name, error class, save(path)) for the save routes: the compiled routes R7, R8 (without intents), W0e and
        R4, and the memory-saving routes R1 and SRS."""
        make = (lambda: result) if result is not None else DV.mined
        rw, api, si = self.rw, self.api, self.si

        def engine(fn):
            def run(path):
                with mock.patch.object(rw, "SELECTED", "engine"):
                    return fn(path)
            return run
        return [("R7", self.s.Error, lambda p: self.s.save_result(make(), DV.graphs(), p, **SETTINGS)),
                ("R8", self.s.Error, lambda p: self.s.fca.save(DV.graphs(), make(), p, intents=False, **SETTINGS)),
                ("W0e", self.s.Error, engine(lambda p: rw._save_result(self.s, make(), DV.graphs(), p, **SETTINGS))),
                ("R4", self.s.Error, engine(lambda p: api.save_result(make(), DV.graphs(), p, **SETTINGS))),
                ("R1", si.InterchangeError, lambda p: api.save_result(make(), DV.graphs(), p, **SETTINGS)),
                ("SRS", si.InterchangeError, lambda p: si.save_result_streaming(make(), DV.graphs(), p, None,
                                                                                **SETTINGS))]

    def refused(self, error, text, fn, *a, **k):
        with self.assertRaises(error) as cm:
            fn(*a, **k)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def doc(self, path):
        with open(path, "rb") as fh:
            raw = fh.read()
        return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


class PathRule(Case):
    def test_paths_that_do_not_name_a_file_are_refused_first(self):
        for name, error, save in self.routes():
            for path in (b"out.json", 5, None, object(), "a\x00b.json", "", ".", "..", "dir/", "x/..", "x/."):
                with self.subTest(route=name, path=repr(path)):
                    self.e.CALLS.clear()
                    with self.stand_in():
                        self.refused(error, T_PATH, save, path)
                    self.assertEqual(self.e.CALLS, [], "the stand-in engine was called")
                    self.assertEqual(os.listdir("."), [], "something was made")

    def test_a_path_like_object_is_converted_once(self):
        class P:
            calls = 0

            def __fspath__(self):
                P.calls += 1
                return "p.json"

        class Text(str):
            def __fspath__(self):
                raise AssertionError("a str subclass is read by its stored text")

            def __str__(self):
                raise AssertionError("a str subclass is read by its stored text")
        import pathlib
        for name, error, save in self.routes():
            with self.subTest(route=name):
                P.calls = 0
                with self.stand_in():
                    save(P())
                self.assertEqual(P.calls, 1)
                self.assertEqual(self.doc("p.json")["kind"], "concept-set" if name == "R8" else "mining-result")
                os.unlink("p.json")
                with self.stand_in():
                    save(pathlib.Path("q.json"))
                    save(Text("r.json"))
                self.assertEqual(sorted(os.listdir(".")), ["q.json", "r.json"])
                for n in os.listdir("."):
                    os.unlink(n)

    def test_a_path_like_object_giving_bytes_is_refused(self):
        class B:
            def __fspath__(self):
                return b"b.json"
        for name, error, save in self.routes():
            with self.subTest(route=name):
                with self.stand_in():
                    self.refused(error, T_PATH, save, B())
                self.assertEqual(os.listdir("."), [])

    def test_the_parent_is_resolved_by_the_kernel(self):
        """'link/..' where link -> real/sub: the kernel's parent is real, the lexical (normalised) parent is the current
        folder. The file and every staging entry go to the kernel's parent; the lexical one is untouched."""
        os.makedirs("real/sub")
        os.symlink("real/sub", "link")
        for name, error, save in self.routes():
            with self.subTest(route=name):
                with self.stand_in():
                    save(os.path.join("link", "..", "out.json"))
                self.assertEqual(self.doc("real/out.json")["format"], "sgpminer-interchange")
                self.assertEqual(sorted(os.listdir(".")), ["link", "real"], "the lexical parent was written")
                self.assertEqual(sorted(os.listdir("real")), ["out.json", "sub"], "a staging entry was left")
                os.unlink("real/out.json")


class GzipRule(Case):
    def test_a_path_of_exactly_gz_is_written_as_plain_text(self):
        for name, error, save in self.routes():
            with self.subTest(route=name):
                with self.stand_in():
                    save(".gz")
                with open(".gz", "rb") as fh:
                    self.assertEqual(fh.read(1), b"{")
                os.unlink(".gz")

    def test_a_name_that_is_not_utf8_and_ends_gz_is_compressed(self):
        name_text = "r\udcff.gz"                       # the file-system bytes b"r\xff.gz"
        for name, error, save in self.routes():
            with self.subTest(route=name):
                with self.stand_in():
                    save(name_text)
                with open(os.fsencode(name_text), "rb") as fh:
                    self.assertEqual(fh.read(2), b"\x1f\x8b")
                self.assertEqual(self.doc(name_text)["format"], "sgpminer-interchange")
                os.unlink(name_text)

    def test_the_rule_is_the_engines_on_bytes(self):
        g = self.s._publish.gz_flag
        self.assertTrue(g("a.gz") and g("x/y.json.gz") and g("é.gz") and g("r\udcff.gz"))
        self.assertFalse(g(".gz") or g("a.GZ") or g("a.gz ") or g("gz") or g("x.json"))


class GraphContract(Case):
    def test_only_gc1_is_accepted_by_the_streaming_save(self):
        class Text(str):
            pass
        si = self.si
        for value in ("GC2", "gc1", None, 5, b"GC1", "GC1 "):
            with self.subTest(value=repr(value)):
                with self.stand_in():
                    self.refused(si.InterchangeError, T_GC, si.save_result_streaming, DV.mined(), DV.graphs(),
                                 "s.json", None, value, **SETTINGS)
                self.assertEqual(os.listdir("."), [])
        with self.stand_in():
            si.save_result_streaming(DV.mined(), DV.graphs(), "s.json", None, Text("GC1"), **SETTINGS)
        self.assertEqual(self.doc("s.json")["semantic_versions"]["graph_contract"], "GC1")

    def test_build_document_keeps_the_callers_text(self):
        si = self.si
        with self.stand_in():
            doc = si.build_document(DV.mined(), DV.graphs(), dict(SETTINGS), None, "GCx")
        self.assertEqual(doc["semantic_versions"]["graph_contract"], "GCx")


class Counts(Case):
    def test_negative_counts_are_refused_at_step_3_on_the_streaming_routes(self):
        for name, error, save in self.routes():
            if name not in ("R1", "SRS"):
                continue
            for setting, text in RANGE.items():
                with self.subTest(route=name, setting=setting):
                    self.e.CALLS.clear()
                    with self.stand_in(), mock.patch.dict(SETTINGS, {setting: -1}):
                        self.refused(error, text, save, "n.json")
                    self.assertEqual(self.e.CALLS, [], "the stand-in engine was called")
                    self.assertEqual(os.listdir("."), [])


class Selection(Case):
    def test_a_given_selection_is_compared_with_the_records(self):
        for name, error, save in self.routes():
            if name == "R8":                          # fca.save compared it before
                continue
            for given in ({"objects": 1}, {"object_universe": [1]}, {"object_universe": [0]}):
                with self.subTest(route=name, given=given):
                    with self.stand_in(), mock.patch.dict(SETTINGS, given):
                        self.refused(error, SELECTION, save, "s.json")
                    self.assertEqual(os.listdir("."), [])
            for given in ({"objects": 2}, {"object_universe": [1, 0]}, {}):
                with self.subTest(route=name, given=given):
                    with self.stand_in(), mock.patch.dict(SETTINGS, given):
                        save("s.json")
                    os.unlink("s.json")


class IdentityRule(Case):
    def test_a_pattern_id_that_is_not_text_is_not_valid(self):
        for value in (5, None, b"x", "SGP1.raw.\ud800", ["SGP1"]):
            r = DV.mined()
            r["graph_patterns"][0]["id"] = value
            for name, error, save in self.routes(r):
                with self.subTest(route=name, id=repr(value)):
                    with self.stand_in():
                        self.refused(error, BAD_ID, save, "i.json")
                    self.assertEqual(os.listdir("."), [])

    def test_a_present_run_token_whose_parts_cannot_be_read_is_not_valid(self):
        r = DV.mined()
        r["record"]["effective_config"]["label_scheme"]["vertex_attributes"] = 5        # token kept
        for name, error, save in self.routes(r):
            with self.subTest(route=name):
                with self.stand_in():
                    self.refused(error, BAD_ID, save, "i.json")
        r = DV.mined()
        r["record"]["effective_config"]["label_scheme"]["vertex_attributes"] = 5
        del r["record"]["effective_config"]["label_scheme"]["token"]                   # no token: unreadable
        for name, error, save in self.routes(r):
            with self.subTest(route=name, token="absent"):
                with self.stand_in():
                    self.refused(error, RUN_UNKNOWN, save, "i.json")

    def test_the_derived_pattern_id_is_written_as_exact_text(self):
        class Text(str):
            pass
        r = DV.mined()
        r["graph_patterns"][0]["id"] = Text(r["graph_patterns"][0]["id"])
        req = self.s._read_save(self.s._R7, r, DV.graphs(), dict(SETTINGS), path="d.json")
        stored = req.result["graph_patterns"][0]["id"]
        self.assertIs(type(stored), str)
        self.assertEqual(stored, DV.pattern()["id"])


class Request(Case):
    def test_the_compiled_writer_is_given_every_setting_it_reads(self):
        req = self.s._read_save(self.s._R7, DV.mined(), DV.graphs(), dict(SETTINGS), path="k.json")
        self.assertEqual(tuple(req.engine_settings), self.s._ENGINE_KEYS)
        self.assertEqual(req.engine_settings["object_id_scheme"], "")
        self.assertEqual(req.engine_settings["min_support"], 1)
        concept = self.s._Route(rows=False, record_rules=False, concept=True, compared=self.s._SAVE_SETTINGS,
                                checks=lambda *a: None)
        req = self.s._read_save(concept, DV.mined(), DV.graphs(), dict(SETTINGS, objects=2), path="k.json",
                                intents=False)
        self.assertEqual((req.engine_settings["objects"], req.engine_settings["object_universe"]), (2, None))

    def test_one_derivation_of_the_object_ids(self):
        calls = []
        real = self.s._r.object_ids

        def spy(*a, **k):
            calls.append(a)
            return real(*a, **k)
        r = DV.mined()
        r["object_id_method"] = self.s._r.FALLBACK_METHOD
        r["object_stable_ids"] = list(real(tuple(DV.graphs()), self.s._r.FALLBACK_METHOD, "raw"))
        # rc25: R7 reads through RULES, whose derivation is _rules.object_ids: once for the request; R46 (check_run)
        # compares the stored ids with the request's (Pass J: no second derivation)
        with mock.patch.object(self.s._r, "object_ids", spy):
            req = self.s._read_save(self.s._R7, r, DV.graphs(), dict(SETTINGS), path="o.json")
        self.assertEqual(len(calls), 1)
        self.assertEqual(req.object_ids, tuple(r["object_stable_ids"]))

    def test_the_prediction_is_made_once_on_the_request(self):
        # rc25 (E-rc25-25): R7 has no per-save prediction; the writer's emitter over the request remains the .gz length
        # rule's measure (_native_save), and it gives the written text's length and content hash (Pass G,
        # Pass G: _predict_content counts the length only; the emitter's hash is computed here)
        req = self.s._read_save(self.s._R7, DV.mined(), DV.graphs(), dict(SETTINGS), path="p.json")
        h = hashlib.sha256()
        for chunk in self.s._jchunks(self.s._predicted_document(req)):
            h.update(chunk)
        content, length = h.hexdigest(), self.s._predict_content(req)
        self.assertFalse(hasattr(req, "prediction"))          # rc25: no prediction slot (E-rc25-25)
        self.s.save_result(DV.mined(), DV.graphs(), "p.json", **SETTINGS)
        with open("p.json", "rb") as fh:
            text = fh.read()
        self.assertEqual(length, len(text))
        self.assertEqual(json.loads(text)["content_sha256"], content)
        with self.assertRaises(AttributeError):
            req.prediction = None


class ReadBack(Case):
    def writer(self, change):
        faithful = self.writer_save

        def write(r, g, p, **k):
            out = faithful(r, g, p, **k)
            change(p)
            return out
        self.e.FAITHFUL["save_result"] = write

    def target(self):
        with open("keep.json", "wb") as fh:
            fh.write(b"EARLIER")
        st = os.lstat("keep.json")
        return (st.st_ino, b"EARLIER")

    def untouched(self, before):
        st = os.lstat("keep.json")
        with open("keep.json", "rb") as fh:
            self.assertEqual((st.st_ino, fh.read()), before)
        self.assertEqual(sorted(os.listdir(".")), ["keep.json"], "a staging entry was left")

    def test_staged_entries_that_are_not_regular_files_are_refused_promptly(self):
        # E-rc25-41: the compiled writer writes to an UNNAMED staged file held by descriptor; the staged name is only a
        # link to it. A swapped staged name never reaches the published file: the bytes published are the writer's,
        # read back from that descriptor, and the swapped entry is never followed or written. Where the staged file is
        # NAMED (the fallback where an unnamed file cannot be made) a staged entry that is not a regular file is refused.
        # Each subtest runs in a fresh folder of its own; no state is carried from one to the next.
        def fifo(p):
            os.unlink(p)
            os.mkfifo(p)

        def sock(p):
            os.unlink(p)
            s = socket.socket(socket.AF_UNIX)
            try:
                s.bind(p)
            finally:
                s.close()

        def folder(p):
            os.unlink(p)
            os.mkdir(p)

        def link(p):
            os.unlink(p)
            os.symlink(other, p)

        def can_bind():
            """The substitution's own kind of address: a short descriptor-relative path (/proc/self/fd/N/<name>, well
            under the 108-byte limit). Only a refusal that means 'local sockets are not permitted here' is a skip; any
            other error fails the test."""
            dfd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
            try:
                try:
                    s = socket.socket(socket.AF_UNIX)
                except OSError as e:
                    if e.errno in (errno.EAFNOSUPPORT, errno.EPERM, errno.EACCES):
                        return False
                    raise
                try:
                    s.bind("/proc/self/fd/%d/probe.sock" % dfd)
                    os.unlink("probe.sock", dir_fd=dfd)
                    return True
                except OSError as e:
                    if e.errno in (errno.EPERM, errno.EACCES):
                        return False
                    raise
                finally:
                    s.close()
            finally:
                os.close(dfd)
        base = os.path.realpath(tempfile.mkdtemp(dir="."))
        other = os.path.join(base, "other.json")                 # the swapped link's target, outside every subtest folder
        with open(other, "wb") as fh:
            fh.write(b"OTHER")
        sockets = can_bind()
        real_unnamed, here = self.s._publish.stage_unnamed, os.getcwd()
        old = signal.signal(signal.SIGALRM, lambda *a: (_ for _ in ()).throw(AssertionError("the read-back blocked")))
        try:
            for what, change in (("fifo", fifo), ("socket", sock), ("folder", folder), ("link", link)):
                for staging in ("unnamed", "named"):
                    with self.subTest(entry=what, staging=staging):
                        if what == "socket" and not sockets:
                            self.skipTest("this system refuses a local socket; the socket case is not tested here")
                        os.chdir(tempfile.mkdtemp(dir=base))     # a fresh folder for this subtest only
                        try:
                            self.one_swap(what, change, staging, real_unnamed, other)
                        finally:
                            os.chdir(here)
        finally:
            signal.signal(signal.SIGALRM, old)
            shutil.rmtree(base)

    def one_swap(self, what, change, staging, real_unnamed, other):
        before = self.target()
        seen = {"called": 0, "unnamed": None, "staged_link": None, "before_commit": None, "tmpfile_errno": None,
                "no_tmpfile_flag": None}
        real_open = os.open

        def unnamed(*a, **k):
            """The allocation witness: records that it was attempted, and why an unnamed file could not be made."""
            seen["called"] += 1
            if staging != "unnamed":
                seen["unnamed"] = False
                return None
            flag = getattr(os, "O_TMPFILE", 0)
            seen["no_tmpfile_flag"] = not flag

            def opening(path, flags, *a2, **k2):
                try:
                    return real_open(path, flags, *a2, **k2)
                except OSError as e:
                    if flag and flags & flag == flag:
                        seen["tmpfile_errno"] = e.errno
                    raise
            with mock.patch.object(self.s._publish.os, "open", opening):
                fd = real_unnamed(*a, **k)
            seen["unnamed"] = fd is not None
            return fd

        def swap(p):
            seen["staged_link"] = os.path.islink(p) and os.readlink(p).startswith("/proc/self/fd/")
            with open(p, "rb") as fh:
                seen["bytes"] = fh.read()
            st = os.lstat("keep.json")
            with open("keep.json", "rb") as fh:
                seen["before_commit"] = (st.st_ino, fh.read())   # nothing published while the writer runs
            change(p)
        self.writer(swap)
        signal.alarm(10)
        error = None
        try:
            with mock.patch.object(self.s._publish, "stage_unnamed", unnamed), \
                    warnings.catch_warnings(record=True) as warned:
                warnings.simplefilter("always")
                try:
                    self.s.save_result(DV.mined(), DV.graphs(), "keep.json", **SETTINGS)
                except self.s.Error as e:
                    error = e
        finally:
            signal.alarm(0)
        warned = [str(w.message) for w in warned if issubclass(w.category, RuntimeWarning)]
        self.assertGreaterEqual(seen["called"], 1, "the staging allocation was never attempted")
        if staging == "unnamed" and not seen["unnamed"]:
            if seen["no_tmpfile_flag"] or seen["tmpfile_errno"] in (errno.EOPNOTSUPP, errno.EISDIR):
                self.skipTest("no unnamed staging (O_TMPFILE) on this file system: the unnamed path is not tested here")
            self.fail("the unnamed allocation was attempted but gave no file, and the file system did not report that "
                      "it lacks O_TMPFILE (errno %r)" % seen["tmpfile_errno"])
        self.assertEqual(seen["unnamed"], staging == "unnamed", "the staging path taken is not the one under test")
        self.assertEqual(seen["staged_link"], staging == "unnamed")
        self.assertEqual(seen["before_commit"], before, "the target changed before the commit")
        left = sorted(n for n in os.listdir(".") if n != "keep.json")
        if staging == "unnamed":
            self.assertIsNone(error, "the save was refused")
            self.assertTrue(stat_is_regular("keep.json"))                # checked before it is opened
            with open("keep.json", "rb") as fh:
                self.assertEqual(fh.read(), seen["bytes"])               # the writer's verified bytes
            with open(other, "rb") as fh:
                self.assertEqual(fh.read(), b"OTHER")                    # the swapped link was not followed
            if left:                                                     # only the swapped entry, and only when reported
                self.assertEqual(len(left), 1, left)
                self.assertTrue(left[0].startswith(".sgp-stage-"), left)
                self.assertEqual(os.listdir(left[0]), ["result.json"])
                entry = os.path.join(os.path.realpath(left[0]), "result.json")
                shown = "%s (given as keep.json)" % os.path.realpath("keep.json")
                self.assertIn(warned, [[LEFT_AFTER.format(shown, entry, why)] for why in LEFT_WHY], warned)
            else:
                self.assertEqual(warned, [])
        else:
            self.assertIsNotNone(error, "Error not raised")
            self.assertTrue(str(error))  # wording not compared (RD v1.0 §0.2)
            st = os.lstat("keep.json")
            self.assertTrue(stat_is_regular("keep.json"))                # checked before it is opened
            with open("keep.json", "rb") as fh:
                self.assertEqual((st.st_ino, fh.read()), before)         # the target is untouched
            notes = getattr(error, "__notes__", [])
            if what == "folder" and left:                                # a folder cannot be unlinked: it is reported
                self.assertEqual(len(left), 1, left)
                self.assertTrue(left[0].startswith(".sgp-stage-"), left)
                self.assertEqual(os.listdir(left[0]), ["result.json"])
                self.assertTrue(os.path.isdir(os.path.join(left[0], "result.json")))
                self.assertTrue(notes and set(notes) == {NOT_REMOVED}, notes)
            else:
                self.assertEqual(left, [], "a staging entry was left")
                self.assertEqual(notes, [])

    def test_trailing_data_is_refused_without_being_held(self):
        def tail(p):
            with open(p, "ab") as fh:
                fh.write(b" " * (8 << 20))
        before = self.target()
        self.writer(tail)
        peaks = []
        real = self.s._publish.verify_stored          # rc25: the one stored-file pass (E-rc25-24)

        def measured(*a):
            tracemalloc.start()
            try:
                return real(*a)
            finally:
                peaks.append(tracemalloc.get_traced_memory()[1])
                tracemalloc.stop()
        with mock.patch.object(self.s._publish, "verify_stored", measured):
            self.refused(self.s.Error, READBACK.format("content"), self.s.save_result, DV.mined(), DV.graphs(),
                         "keep.json", **SETTINGS)
        self.untouched(before)
        self.assertEqual(len(peaks), 1)
        self.assertLess(peaks[0], 3 * self.s._publish.CHUNK, "the read-back held more than its pieces")

    def test_only_the_verified_inode_is_published(self):
        # the NAMED staged file (the fallback where an unnamed file cannot be made; on the unnamed path the verified file
        # has no name to replace): its name is replaced by a byte-identical copy right after the read-back pass
        before = self.target()
        real = self.s._publish.verify_stored          # rc25: the one stored-file pass (E-rc25-24)
        done = {}

        def swapped(fd, *a):
            digest = real(fd, *a)
            name = os.readlink("/proc/self/fd/%d" % fd)              # the staged file the pass read
            with open(name, "rb") as fh:
                data = fh.read()
            with open(name + ".swap", "xb") as fh:     # the same bytes under a new inode (made while the old exists)
                fh.write(data)
            os.replace(name + ".swap", name)
            done["verified"], done["at_name"] = os.fstat(fd).st_ino, os.lstat(name).st_ino
            done["path"] = name
            return digest
        with mock.patch.object(self.s._publish, "verify_stored", swapped), \
                mock.patch.object(self.s._publish, "stage_unnamed", lambda *a, **k: None):
            with self.assertRaises(self.s.Error) as cm:
                self.s.save_result(DV.mined(), DV.graphs(), "keep.json", **SETTINGS)
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
        self.assertIn("at_name", done, "the substitution did not happen")              # proof before the assertions
        self.assertNotEqual(done["verified"], done["at_name"], "the name was not replaced by another inode")
        st = os.lstat("keep.json")
        with open("keep.json", "rb") as fh:
            self.assertEqual((st.st_ino, fh.read()), before)                       # the target is untouched
        left = sorted(n for n in os.listdir(".") if n != "keep.json")              # only the copy, and only reported
        self.assertEqual(len(left), 1, left)
        self.assertEqual([os.path.join(os.path.realpath(left[0]), m) for m in os.listdir(left[0])], [done["path"]])
        self.assertEqual(getattr(cm.exception, "__notes__", []),
                         ["an entry not confirmed as this save's was left: " + done["path"],
                          "the private folder was kept: " + os.path.join(os.path.dirname(done["path"]), "")])

    def test_the_exclusive_engine_route_is_descriptor_only(self):
        """A folder renamed while the compiled writer writes: the file goes to the folder held by descriptor; a folder
        made at the old name receives nothing."""
        os.mkdir("out")

        def move(p):
            os.rename("out", "held")
            os.mkdir("out")
        self.writer(move)
        with mock.patch.object(self.rw, "SELECTED", "engine"), self.stand_in():
            self.rw._write_result(self.s, DV.mined(), DV.graphs(), os.path.join("out", "x.json"), dict(SETTINGS),
                                  exclusive=True)
        self.assertEqual(os.listdir("out"), [], "the replacement folder received an entry")
        self.assertEqual(os.listdir("held"), ["x.json"])
        with self.assertRaises(FileExistsError):       # an existing name is never replaced
            self.e.FAITHFUL["save_result"] = self.writer_save
            with mock.patch.object(self.rw, "SELECTED", "engine"), self.stand_in():
                self.rw._write_result(self.s, DV.mined(), DV.graphs(), os.path.join("held", "x.json"), dict(SETTINGS),
                                      exclusive=True)
        self.assertEqual(os.listdir("held"), ["x.json"])


class ConceptSetsWithIntents(Case):
    """A concept set with intents: the request comparison and the authoritative loader (the stand-in loader makes the
    engine loader's own checks). The stand-in writer finds no intent; `intent_doc` adds one pattern (the graph of
    DV.pattern()) and makes it every concept's intent and description, with the engine's ids. Like the engine's writer
    (which computes intent patterns without occurrence lists), it writes an empty occurrence list (E49)."""

    def intent_doc(self, doc, edit=None, graph=None):
        token = "raw"
        p = graph or {"vertex_labels": list(DV.pattern()["vertex_labels"]), "edges": []}
        canonical = W.canonical_serialization({"vertex_labels": p["vertex_labels"], "edges": p["edges"]})
        pid = "SGP1.%s.%s" % (token, sha(canonical))
        sc = doc["scientific"]
        sc["patterns"] = [{"canonical": canonical, "edges": [list(e) for e in p["edges"]], "extent": [0, 1], "id": pid,
                           "occurrences": [],
                           "vertex_labels": list(p["vertex_labels"])}]
        did = "SGPD1." + sha("GC1\n" + token + "\n" + pid + "\n")
        uid = doc["universe"]["object_universe_id"]
        for c in sc["concepts"]:
            c["intent"], c["description"], c["description_id"] = [0], [0], did
            c["instance_id"] = "SGPI1." + sha(did + "\n" + sc["universe_declaration"] + "\n" + uid + "\n" +
                                              c["extent_id"])
        if edit is not None:
            edit(doc)
        return doc

    def concept_writer(self, edit=None, raw=None, graph=None):
        faithful = self.concept_save

        def write(g, r, i, p, **k):
            out = faithful(g, r, i, p, **k)
            with open(p, "rb") as fh:
                doc = json.loads(fh.read())
            doc.pop("content_sha256")
            text = W._finish(self.intent_doc(doc, edit, graph))
            with open(p, "wb") as fh:
                fh.write(raw(text) if raw is not None else text)
            return out
        self.e.FAITHFUL["fca_save_concept_set"] = write

    def save(self, path="c.json"):
        return self.s.fca.save(DV.graphs(), DV.mined(), path, **SETTINGS)

    def test_a_valid_intent_is_accepted(self):
        self.concept_writer()
        self.save()
        self.assertEqual(self.doc("c.json")["scientific"]["concepts"][0]["intent"], [0])

    def test_true_is_never_taken_for_one(self):
        cases = {"delta": lambda d: d["scientific"]["concepts"][0].update(delta=True),
                 "extent member": lambda d: d["scientific"]["concepts"][0].update(extent=[False, True]),
                 "has_intents": lambda d: d["scientific"].update(has_intents=1),
                 "input_graph_count": lambda d: d["universe"].update(input_graph_count=False)}
        for what, edit in cases.items():
            with self.subTest(slot=what):
                self.concept_writer(edit)
                with self.assertRaises(self.s.Error) as cm:
                    self.save()
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2) (R8T in-pass request comparison, ARCH §2.5)
                self.assertEqual(os.listdir("."), [])

    # E-rc25-25: the patterns' graphs are the engine's computed intents (K11) and the per-save
    # check-load is gone; a writer/loader mismatch is detected by qualification (QS-3, F8: the output does not load in
    # fca.load). Qualification-based verification is not a guarantee of correct serialization on every future save.
    def test_a_pattern_graph_outside_the_format_is_refused_by_the_loader(self):
        """An edge endpoint that is not a vertex of its pattern: published per save; fca.load refuses it (F8); the save
        makes no compiled canonical call on a pattern graph from the file."""
        def far(d):
            d["scientific"]["patterns"][0]["edges"] = [[0, (1 << 32) + 0, "x"]]
        self.concept_writer(far)
        self.e.CALLS.clear()
        self.save()
        self.assertFalse([c for c in self.e.CALLS if c[0] == "canonical_serialization" and
                          isinstance(c[1][0], dict) and c[1][0].get("edges")], "the graph reached the compiled call")
        self.refused(self.s.Error, READBACK.format("content"), self.s.fca.load, "c.json")

    def test_a_canonical_text_that_does_not_follow_from_its_graph_is_refused_by_the_loader(self):
        def other(d):
            d["scientific"]["patterns"][0]["vertex_labels"] = ["B"]      # canonical and id kept: they no longer follow
        self.concept_writer(other)
        self.save()
        self.refused(self.s.Error, READBACK.format("content"), self.s.fca.load, "c.json")      # QS-3 / F8

    def test_the_description_must_be_within_the_intent(self):
        for what, edit in (("not within", lambda d: d["scientific"]["concepts"][0].update(intent=[])),
                           ("index too large", lambda d: d["scientific"]["concepts"][0].update(intent=[0, 1])),
                           ("wrong description id",
                            lambda d: d["scientific"]["concepts"][0].update(description_id="SGPD1." + "0" * 64))):
            with self.subTest(case=what):
                self.concept_writer(edit)
                self.refused(self.s.Error, READBACK.format("scientific"), self.save)
                self.assertEqual(os.listdir("."), [])

    def test_exactly_one_final_newline(self):
        for what, raw in (("two", lambda t: t + b"\n"), ("space", lambda t: t + b" "), ("none", lambda t: t[:-1])):
            with self.subTest(end=what):
                self.concept_writer(raw=raw)
                self.refused(self.s.Error, READBACK.format("content"), self.save)

    def test_a_missing_member_is_named(self):
        self.concept_writer(lambda d: d.pop("provenance"))
        self.refused(self.s.Error, READBACK.format("provenance"), self.save)

    # ---- the canonical form is decided before any member (requirement: §C.2; rc22 C3 RB-0 first) ----
    def test_members_out_of_key_order_are_a_content_refusal(self):
        def swap(text):                               # two keys of one concept exchanged, the hash made consistent
            swapped = text.replace(b'"delta":1,"description":[0]', b'"description":[0],"delta":1', 1)
            self.assertNotEqual(swapped, text)
            return rehash(self.s, swapped)
        self.concept_writer(raw=swap)
        self.refused(self.s.Error, READBACK.format("content"), self.save)

    def test_trailing_text_is_refused_even_when_the_hash_covers_it(self):
        self.concept_writer(raw=lambda text: rehash(self.s, text + b"\n"))
        self.refused(self.s.Error, READBACK.format("content"), self.save)

    def test_long_trailing_text_is_refused(self):
        self.concept_writer(raw=lambda text: rehash(self.s, text + b" " * (16 << 20)))
        self.refused(self.s.Error, READBACK.format("content"), self.save)
        self.assertEqual(os.listdir("."), [])



class ReadBackGaps(Case):
    """Requirements the mutation programme found unobserved (§C.1, §C.3, E41, P0, P2)."""

    def writer(self, change):
        faithful = self.writer_save

        def write(r, g, p, **k):
            out = faithful(r, g, p, **k)
            change(p)
            return out
        self.e.FAITHFUL["save_result"] = write

    def test_a_stale_stored_hash_of_the_right_length_is_refused(self):
        def stale(p):
            with open(p, "rb") as fh:
                text = fh.read()
            size = len(envelope_prefix("0" * 64))
            other = "f" * 64 if not text.startswith(envelope_prefix("f" * 64)) else "e" * 64
            with open(p, "wb") as fh:
                fh.write(envelope_prefix(other) + text[size:])        # the body unchanged
        self.writer(stale)
        self.refused(self.s.Error, READBACK.format("content"), self.s.save_result, DV.mined(), DV.graphs(), "k.json",
                     **SETTINGS)
        self.assertEqual(os.listdir("."), [])

    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_a_staged_entry_that_is_not_a_regular_file_is_refused_even_with_data(self):
        held = []

        def fifo(p):                                  # rc25: PUB's commit opens the staged entry once (S_ISREG)
            os.unlink(p)
            os.mkfifo(p)
            held.append(os.open(p, os.O_RDWR | os.O_NONBLOCK))     # a writer holds it, with data waiting in the pipe
            os.write(held[-1], b"{}\n")
        self.writer(fifo)
        try:
            self.refused(self.s.Error, READBACK.format("content"), self.s.save_result, DV.mined(), DV.graphs(),
                         "q.json", **SETTINGS)
        finally:
            for fd in held:
                os.close(fd)
        self.assertEqual(os.listdir("."), [])

    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_opening_the_staged_entry_never_waits(self):
        fired = []

        def fifo(p):
            os.unlink(p)
            os.mkfifo(p)

        def alarm(*a):
            fired.append(1)
            raise AssertionError("the read-back waited on the staged entry")
        self.writer(fifo)
        old = signal.signal(signal.SIGALRM, alarm)
        try:
            signal.alarm(5)
            try:
                with self.assertRaises(self.s.Error):
                    self.s.save_result(DV.mined(), DV.graphs(), "w.json", **SETTINGS)
            finally:
                signal.alarm(0)
        finally:
            signal.signal(signal.SIGALRM, old)
        self.assertEqual(fired, [], "the open waited until the alarm")

    def test_streaming_staging_is_in_the_paths_own_parent(self):
        os.makedirs("real/sub")
        os.symlink("real/sub", "link")
        seen = []
        real = self.s._publish.stage                  # rc25: PUB's one staging function

        def spy(dir_fd, prefix, digits=12):
            seen.append(os.fstat(dir_fd))
            return real(dir_fd, prefix, digits)
        real_unnamed = self.s._publish.stage_unnamed          # Pass N (E-rc25-41): the unnamed staging (O_TMPFILE)

        def spy_unnamed(dir_fd):
            seen.append(os.fstat(dir_fd))
            return real_unnamed(dir_fd)
        with self.stand_in(), mock.patch.object(self.s._publish, "stage", spy), \
                mock.patch.object(self.s._publish, "stage_unnamed", spy_unnamed):
            self.si.save_result_streaming(DV.mined(), DV.graphs(), os.path.join("link", "..", "o.json"), None,
                                          **SETTINGS)
        self.assertEqual(len(seen), 1)
        self.assertTrue(os.path.samestat(seen[0], os.stat("real")), "not staged in the folder the kernel resolves")
        self.assertTrue(os.path.exists("real/o.json"))

    def test_the_path_checks_read_the_stored_text(self):
        class Hiding(str):
            def __contains__(self, item):
                return False
        for name, error, save in self.routes():
            with self.subTest(route=name):
                with self.stand_in():
                    self.refused(error, T_PATH, save, Hiding("a\x00b.json"))
                self.assertEqual(os.listdir("."), [])

    def test_the_gzip_rule_counts_file_system_bytes(self):
        name_text = "\udcff.gz"                       # 4 file-system bytes: b"\xff.gz"
        for name, error, save in self.routes():
            with self.subTest(route=name):
                with self.stand_in():
                    save(name_text)
                with open(name_text, "rb") as fh:
                    self.assertEqual(fh.read(2), b"\x1f\x8b")
                os.unlink(name_text)


class RecordNames(Case):
    def test_a_diagnostics_name_that_is_not_text_is_refused_on_every_route(self):
        text = "'diagnostics' must be a finite number that can be written in the file"
        for diagnostics in ({5: 1.0}, {"d": 1.0, (1,): 2.0}):
            for name, error, save in self.routes(DV.mined(diagnostics=diagnostics)):
                with self.subTest(route=name, diagnostics=repr(diagnostics)):
                    self.e.CALLS.clear()
                    with self.stand_in():
                        self.refused(error, text, save, "x.json")
                    self.assertEqual(self.e.CALLS, [], "the stand-in engine was called")
                    self.assertEqual(os.listdir("."), [])

    def test_the_first_fault_in_stored_order_decides(self):
        r = DV.mined(provenance={"a": "b", 5: "c"}, diagnostics={7: 1.0})
        for name, error, save in self.routes(r):
            with self.subTest(route=name):
                with self.stand_in():
                    self.refused(error, DV.PROV, save, "x.json")


class SharedInputs(Case):
    def test_an_edge_list_shared_by_graphs_is_copied_once(self):
        """rc25 (ARCH 2.6: one simple private copy, by the RULES reader): v1.5's K12 memo of shared caller lists went
        with its boundary (_save_graphs, deleted); each graph's edges are read into the request on their own (equal
        values, never the caller's list), and a list shared by graphs is checked against each graph's vertex count."""
        R, n = self.s._r, 64
        labels = ["A"] * (n + 1)
        shared = [[i, i + 1, "x"] for i in range(n)]          # one caller list, shared by three graphs
        gs = [{"vertex_labels": labels, "edges": shared} for _ in range(3)]
        G = R.read_graphs(gs)
        for g in G:
            self.assertIsNot(g["edges"], shared)
            self.assertEqual([list(e) for e in g["edges"]], shared)
        bigger = [{"vertex_labels": labels, "edges": shared}, {"vertex_labels": ["A"] * 2, "edges": shared}]
        with self.assertRaises(R.Refusal):            # the same list, read again under another graph's vertex count
            R.read_graphs(bigger)


class SavedPatterns(Case):
    def test_host_checks_come_before_any_compiled_call(self):
        """An attributed graph cannot be rechecked against saved patterns: refused before the compiled token,
        canonical and containment calls (the memory-saving routes accept attributed graphs otherwise)."""
        graphs = [{"vertex_attributes": [{"label": "A"}, {"label": "B"}], "edges": [[0, 1, {"label": "x"}]],
                   "object_id": "g0"}, {"vertex_attributes": [{"label": "A"}], "edges": [], "object_id": "g1"}]
        r = DV.mined()
        r["record"]["effective_config"]["object_id_scheme"] = "s"
        r["object_id_method"] = "adapter:s"
        r["object_stable_ids"] = list(self.s._r.object_ids(
            tuple({"object_id": g["object_id"]} for g in graphs), "adapter:s", "raw"))
        self.e.CALLS.clear()
        with self.stand_in():
            self.refused(self.si.InterchangeError, "the supplied graphs do not match the saved result",
                         self.si.save_result_streaming, r, graphs, "h.json", None, object_id_scheme="s", **SETTINGS)
        self.assertEqual(self.e.CALLS, [], "a compiled call came before the refusal")
        self.assertEqual(os.listdir("."), [])



class CopyFallback(Case):
    """The exclusive publication where hard links are not supported (a documented exception): it copies into a name
    created exclusively. An existing name of any kind is never replaced, truncated or followed; an ordinary failure
    during the copy leaves the partly written new file (never removed by name) and the documented staging state."""

    def no_links(self):
        def refuse(*a, **k):
            raise OSError(1, "stand-in: links are not supported")
        return mock.patch.object(os, "link", refuse)

    def exclusive(self, route, path):
        with mock.patch.object(self.rw, "SELECTED", route), self.stand_in():
            return self.rw._write_result(self.s, DV.mined(), DV.graphs(), path, dict(SETTINGS), exclusive=True)

    def test_an_existing_name_is_never_replaced(self):
        os.mkdir("out")
        for route in ("streaming", "engine"):
            for kind in ("file", "link", "dangling link", "folder"):
                with self.subTest(route=route, existing=kind):
                    target = os.path.join("out", "x.json")
                    if kind == "file":
                        with open(target, "wb") as fh:
                            fh.write(b"EARLIER")
                    elif kind == "link":
                        with open("elsewhere", "wb") as fh:
                            fh.write(b"OTHER")
                        os.symlink(os.path.abspath("elsewhere"), target)
                    elif kind == "dangling link":
                        os.symlink(os.path.abspath("missing"), target)
                    else:
                        os.mkdir(target)
                    with self.no_links(), self.assertRaises(FileExistsError):
                        self.exclusive(route, target)
                    if kind == "file":
                        with open(target, "rb") as fh:
                            self.assertEqual(fh.read(), b"EARLIER")
                    elif kind == "link":
                        with open("elsewhere", "rb") as fh:
                            self.assertEqual(fh.read(), b"OTHER")
                    self.assertFalse(os.path.lexists("missing"), "a dangling link was followed")
                    for n in os.listdir("out"):              # the streaming route keeps its staging entry
                        p = os.path.join("out", n)
                        if os.path.isdir(p) and not os.path.islink(p):
                            os.rmdir(p)
                        else:
                            os.unlink(p)
                    if os.path.lexists("elsewhere"):
                        os.unlink("elsewhere")

    def test_a_failed_copy_leaves_the_documented_state(self):
        real_fsync = os.fsync
        for route in ("streaming", "engine"):
            with self.subTest(route=route):
                os.mkdir("out")
                target = os.path.join("out", "x.json")
                calls = []

                def failing(fd):                       # the copy's own sync fails (an input/output error)
                    calls.append(fd)
                    st = os.fstat(fd)
                    if os.path.exists(target) and os.path.samestat(st, os.stat(target)):
                        raise OSError(5, "stand-in: input/output error")
                    return real_fsync(fd)
                with self.no_links(), mock.patch.object(os, "fsync", failing), self.assertRaises(OSError) as cm:
                    self.exclusive(route, target)       # the same OSError, with the observed outcome attached
                self.assertEqual(cm.exception.errno, 5)
                self.assertEqual((cm.exception.published, cm.exception.left), (False, None))
                self.assertTrue(any(x.startswith("the published copy does not match the verified file") for x in cm.exception.__notes__))
                self.assertFalse(os.path.exists(target), "the partly written new file was left")
                left = sorted(os.listdir("out"))
                # rc25, E-rc25-23: the streaming staging file is removed too (the engine's private folder by
                # descriptor); Pass L (F10): the partly written copy at the name is removed as well, so nothing is left
                self.assertEqual(left, [])
                for n in left:
                    os.unlink(os.path.join("out", n))
                os.rmdir("out")



class ContractClauses(Case):
    """Clauses of the contract that name an existing text, each with cases on every save route (audit U1-U9; no clause is
    left "not varied"). The texts are the package's existing ones; the class is the route's (range texts: ValueError on
    the compiled routes, as mine() gives)."""

    def each(self, result_fn, text, cfg=None, graphs=None, routes=None, error_of=None):
        for name, error, _save in self.routes():
            if routes is not None and name not in routes:
                continue
            r = result_fn()
            g = graphs() if graphs is not None else DV.graphs()
            settings = dict(SETTINGS, **(cfg or {}))
            save = dict((n, s) for n, _e, s in self.routes_with(r, g, settings))[name]
            want = error_of(name, error) if error_of is not None else error
            with self.subTest(route=name):
                self.e.CALLS.clear()
                with self.stand_in():
                    self.refused(want, text, save, "u.json")
                self.assertEqual(os.listdir("."), [])

    def routes_with(self, r, g, settings):
        rw, api, si = self.rw, self.api, self.si

        def engine(fn):
            def run(path):
                with mock.patch.object(rw, "SELECTED", "engine"):
                    return fn(path)
            return run
        return [("R7", self.s.Error, lambda p: self.s.save_result(r, g, p, **settings)),
                ("R8", self.s.Error, lambda p: self.s.fca.save(g, r, p, intents=False, **settings)),
                ("W0e", self.s.Error, engine(lambda p: rw._save_result(self.s, r, g, p, **settings))),
                ("R4", self.s.Error, engine(lambda p: api.save_result(r, g, p, **settings))),
                ("R1", si.InterchangeError, lambda p: api.save_result(r, g, p, **settings)),
                ("SRS", si.InterchangeError, lambda p: si.save_result_streaming(r, g, p, None, **settings))]

    def test_u1_item_counts(self):
        for k in (2, 4):
            def graphs(k=k):
                gs = DV.graphs()
                gs[0]["edges"] = [[0, 1, "x", "y"][:k]]
                return gs
            self.each(DV.mined, "graph 0: each edge must have 3 items", graphs=graphs)

            def pattern_edge(k=k):
                r = DV.mined()
                r["graph_patterns"][0]["edges"] = [[0, 0, "x", "y"][:k]]
                return r
            self.each(pattern_edge, "graph pattern 0: each edge must have 3 items")
        for arc in ([0], [0, 0, 0]):
            def arcs(arc=arc):
                r = DV.mined()
                r["arcs"] = [arc]
                return r
            self.each(arcs, "an arc must have exactly 2 items")

    def test_u2_more_objects_than_graphs(self):
        self.each(lambda: DV.mined(objects=3, object_universe=[]), "the record has more objects than there are graphs")

    def test_u3_another_number_of_graphs(self):
        for count in (1, 3):
            for name, error, _s in self.routes():
                r = DV.mined(input_graphs=count)
                save = dict((n, s) for n, _e, s in self.routes_with(r, DV.graphs(), dict(SETTINGS)))[name]
                text = self.s._r.NOT_RUN_COUNT if name in ("R7", "R8", "W0e", "R4") else self.s._INPUT_COUNT
                with self.subTest(route=name, input_graphs=count):
                    with self.stand_in():
                        self.refused(error, text, save, "u.json")
                    self.assertEqual(os.listdir("."), [])

    def test_u4_record_universe(self):
        self.each(lambda: DV.mined(object_universe=[0, 0]), "the object selection names the same object more than once")
        self.each(lambda: DV.mined(objects=1, object_universe=[0, 1]), "the record's object count does not match its object universe")

    def test_u5_extent_outside_a_universe_that_is_not_the_first_graphs(self):
        def result():
            r = DV.mined(objects=1, object_universe=[1])
            r["patterns"] = [{"extent": [0], "delta": 1}]
            return r
        # fca.save refuses any universe that is not the first graphs first (version 1.0, its own documented text)
        self.each(result, "a pattern's extent has a member that is not in the object universe", routes=("R7", "W0e", "R4", "R1", "SRS"))

    def test_u6_vertex_sources_length(self):
        def graphs():
            gs = DV.graphs()
            gs[0]["vertex_sources"] = ["s"]
            return gs
        self.each(DV.mined, "graph 0: 'vertex_sources' must be empty or have one entry per vertex", graphs=graphs)

    def test_u7_measurements_by_the_existing_conversion_rule(self):
        class F:
            def __float__(self):
                return 0.5

        class I:
            def __index__(self):
                return 2

        class T(str):
            def __float__(self):
                return 0.25

        class Bad:
            def __float__(self):
                raise RuntimeError("no")
        for name, _error, _s in self.routes():
            if name == "R8":                          # a concept set writes no measurements
                continue
            for value in (F(), I(), T("x")):
                r = DV.mined(wall_seconds=value, diagnostics={"d": value})
                save = dict((n, s) for n, _e, s in self.routes_with(r, DV.graphs(), dict(SETTINGS)))[name]
                with self.subTest(route=name, value=type(value).__name__):
                    with self.stand_in():
                        save("m.json")
                    self.assertEqual(self.doc("m.json")["non_scientific"]["wall_seconds"],
                                     "%.6f" % float(value))
                    os.unlink("m.json")
        self.each(lambda: DV.mined(wall_seconds=Bad()), "a measurement in the record (wall_seconds or a diagnostic) is not a number")

    def test_u8_ranges(self):
        compiled = ("R7", "R8", "W0e", "R4")
        for setting, value in (("objects", -1), ("objects", 1 << 64), ("min_support", 0), ("min_support", -1),
                               ("min_support", 1 << 64), ("delta_threshold", -1), ("delta_threshold", 1 << 64)):
            with self.subTest(setting=setting, value=value):
                self.each(DV.mined, RANGE[setting], cfg={setting: value},
                          error_of=lambda name, error: ValueError if name in compiled else error)

    def test_u9_empty_selection(self):
        for empty in ([], (), range(0)):
            with self.subTest(selection=repr(empty)):
                self.each(DV.mined, self.s._r.EMPTY_SELECTION, cfg={"object_universe": empty})



class CompiledSaveRoutes(Case):
    """E43-E45: the observable consequences of the one compiled-save function."""

    def test_e43_the_exclusive_engine_export_needs_proc_like_the_other_compiled_routes(self):
        os.mkdir("out")
        written = []
        faithful = self.writer_save
        self.e.FAITHFUL["save_result"] = lambda *a, **k: written.append(a[2]) or faithful(*a, **k)
        with mock.patch.object(os.path, "samestat", lambda a, b: False):     # rc25: PUB's E43 check and _through_proc
            with mock.patch.object(self.rw, "SELECTED", "engine"), self.stand_in(), self.assertRaises(OSError) as cm:
                self.rw._write_result(self.s, DV.mined(), DV.graphs(), os.path.join("out", "x.json"), dict(SETTINGS),
                                      exclusive=True)
            self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
            self.assertEqual((written, os.listdir("out")), ([], []), "written by name, or a folder was left")
            for name, save in (("R7", lambda p: self.s.save_result(DV.mined(), DV.graphs(), p, **SETTINGS)),
                               ("R8", lambda p: self.s.fca.save(DV.graphs(), DV.mined(), p, intents=False, **SETTINGS))):
                with self.subTest(route=name):
                    with self.assertRaises(OSError) as cm:
                        save(os.path.join("out", "y.json"))
                    self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)
                    self.assertEqual(os.listdir("out"), [])
        with mock.patch.object(self.rw, "SELECTED", "engine"), self.stand_in():
            self.rw._write_result(self.s, DV.mined(), DV.graphs(), os.path.join("out", "x.json"), dict(SETTINGS),
                                  exclusive=True)
        self.assertTrue(written and all(p.startswith("/proc/self/fd/") for p in written))
        self.assertEqual(os.listdir("out"), ["x.json"])

    def test_e44_the_measuring_copy_is_in_the_private_folder(self):
        seen = []
        faithful = self.concept_save

        def write(g, r, i, p, **k):
            seen.append((p, os.path.realpath(os.path.dirname(p)), os.stat(os.path.dirname(p)).st_mode & 0o777))
            return faithful(g, r, i, p, **k)
        self.e.FAITHFUL["fca_save_concept_set"] = write
        temp = tempfile.mkdtemp()
        with mock.patch.object(tempfile, "tempdir", temp):
            self.s.fca.save(DV.graphs(), DV.mined(), "c.json.gz", **SETTINGS)          # intents (the default)
        self.assertEqual(len(seen), 2, "no measuring copy, or more than one")
        (first, folder, mode), (second, folder2, _m) = seen
        self.assertFalse(first.endswith(".gz"))
        self.assertTrue(second.endswith(".gz"))
        self.assertEqual(folder, folder2)
        self.assertEqual(os.path.dirname(folder), os.getcwd())
        self.assertTrue(os.path.basename(folder).startswith(".sgp-stage-"))
        self.assertEqual(mode, 0o700)
        self.assertEqual(os.listdir(temp), [], "something was written in the temporary folder")
        self.assertEqual(os.listdir("."), ["c.json.gz"])
        os.rmdir(temp)

    def test_e45_every_setting_is_given_and_the_output_is_unchanged(self):
        captured = []
        faithful = self.writer_save
        self.e.FAITHFUL["save_result"] = lambda r, g, p, **k: captured.append(dict(k)) or faithful(r, g, p, **k)
        self.s.save_result(DV.mined(), DV.graphs(), "e.json", **SETTINGS)
        self.assertEqual(len(captured), 1)
        self.assertEqual(tuple(captured[0]), self.s._ENGINE_KEYS)
        req = self.s._read_save(self.s._R7, DV.mined(), DV.graphs(), dict(SETTINGS), path="x.json")
        given_only = {k: v for k, v in req.settings.items()}                  # rc22's form: the given settings only
        with open("e.json", "rb") as fh:
            explicit = fh.read()
        W.save_result(req.result, req.graphs, "g.json", self.s.Error, **given_only)
        with open("g.json", "rb") as fh:
            self.assertEqual(fh.read(), explicit, "giving every setting explicitly changed the output")
        concept = self.s._read_save(
            self.s._Route(rows=False, record_rules=False, concept=True, compared=self.s._SAVE_SETTINGS),
            DV.mined(), DV.graphs(), dict(SETTINGS), path="c.json", intents=False)
        rc22 = {k: v for k, v in concept.settings.items() if k not in ("objects", "object_universe")}
        rc22["objects"] = concept.result["record"]["objects"]
        for name, kwargs in (("explicit", concept.engine_settings), ("given", rc22)):
            W.fca_save_concept_set(concept.graphs, concept.result, False, name + ".json", self.s.Error, **kwargs)
        with open("explicit.json", "rb") as a, open("given.json", "rb") as b:
            self.assertEqual(a.read(), b.read())


class IdentityHelpers(Case):
    def test_t1a_the_public_fallback_helper_gives_the_requests_ids(self):
        """A save request's object identities (fallback method) equal object_stable_id_fallback(graph, token, 'GC1'),
        for ASCII and non-ASCII labels, on a compiled route and a memory-saving route."""
        S = self.si
        for labels in (["A", "B"], ["A", "\u00e9\u4e2d"]):              # vertex 0 keeps the occurrences' label
            gs = DV.graphs()
            gs[0]["vertex_labels"] = labels
            gs[0]["edges"] = [[0, 1, "x" if labels[1] == "B" else "\u00df"]]
            with self.subTest(labels=labels):
                want = tuple(object_stable_id_fallback(g, "raw", "GC1") for g in gs)
                req = self.s._read_save(self.s._R7, DV.mined(), gs, dict(SETTINGS), path="a.json")
                with self.stand_in():
                    sreq = S._streaming_request(DV.mined(), gs, dict(SETTINGS), path="b.json")
                self.assertEqual(req.object_ids, want)
                self.assertEqual(sreq.object_ids, want)
                self.assertEqual(req.object_id_method, self.s._r.FALLBACK_METHOD)


class HashDomain(Case):
    """V4: on every output kind (mining results from the compiled and the memory-saving writers, concept sets with and
    without intents; .json and .gz) the stored content hash, the loaders' hash (the canonical text without the member,
    plus one newline), the read-back rule (the prefix, then the hash of '{' and the rest) and, where there is one, the
    prediction are one value; the text is canonical with exactly one final newline."""

    def check(self, path, prediction=None):
        with open(path, "rb") as fh:
            raw = fh.read()
        text = gzip.decompress(raw) if path.endswith(".gz") else raw
        if path.endswith(".gz"):
            self.assertEqual(raw[:2], b"\x1f\x8b")
        doc = json.loads(text)
        stored = doc["content_sha256"]
        rest = {k: v for k, v in doc.items() if k != "content_sha256"}
        from test_rc25_loadsplit import _ref_canon as canon        # v1.5's canonical form, verbatim
        self.assertEqual(text, (canon(doc) + "\n").encode("utf-8"), "not canonical with one final newline")
        loader = hashlib.sha256((canon(rest) + "\n").encode("utf-8")).hexdigest()
        self.assertEqual(loader, stored)          # E-rc25-25: the read-back prefix rule and the prediction are removed

    def test_v4_one_hash_domain_on_every_output_kind(self):
        R = self.s._R7
        for ext in (".json", ".json.gz"):
            with self.subTest(ext=ext):
                self.s.save_result(DV.mined(), DV.graphs(), "r" + ext, **SETTINGS)
                self.check("r" + ext)                     # E-rc25-25: no per-save prediction
                with self.stand_in():
                    self.si.save_result_streaming(DV.mined(), DV.graphs(), "s" + ext, None, **SETTINGS)
                self.check("s" + ext)
                with open("r" + ext, "rb") as a, open("s" + ext, "rb") as b:
                    self.assertEqual(gzip.decompress(a.read()) if ext.endswith(".gz") else a.read(),
                                     gzip.decompress(b.read()) if ext.endswith(".gz") else b.read(),
                                     "the two writers differ")
                for intents in (False, True):
                    self.s.fca.save(DV.graphs(), DV.mined(), "c%d%s" % (intents, ext), intents=intents, **SETTINGS)
                    self.check("c%d%s" % (intents, ext))



class VerdictDiscipline(Case):
    """C5: every refusal of a missing or unreadable run setting or record is the UNKNOWN verdict of a recheck, refused by
    the one dispatcher `_require`; none is raised directly."""

    def test_no_unknown_refusal_bypasses_the_dispatcher(self):
        import ast
        for name in ("__init__.py", "fca.py"):
            path = os.path.join(PKG, "engine", "prebuilt", "sgpminer", name)
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            parents = {}
            for node in ast.walk(tree):
                for child in ast.iter_child_nodes(node):
                    parents[child] = node
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and node.id == "_RUN_UNKNOWN" and isinstance(node.ctx, ast.Load):
                    up, inside = node, False
                    while up in parents:
                        up = parents[up]
                        if isinstance(up, ast.Raise):
                            break
                        if isinstance(up, ast.Call) and isinstance(up.func, ast.Name) and up.func.id == "_require":
                            inside = True
                            break
                    with self.subTest(file=name, line=node.lineno):
                        self.assertTrue(inside, "an UNKNOWN text is used outside _require (line %d)" % node.lineno)

    def test_a_missing_run_scheme_is_an_unknown_verdict_on_every_route(self):
        text = "the run's setting 'label_scheme' cannot be read from the result's record"
        r = DV.mined()
        del r["record"]["effective_config"]["label_scheme"]
        routes = self.routes(r) + [
            ("compute_intents", self.s.Error, lambda p: self.s.compute_intents(DV.graphs(), r, **SETTINGS)),
            ("fca.build", self.s.Error, lambda p: self.s.fca.build(DV.graphs(), r, **SETTINGS)),
            ("Miner.intents", self.s.Error, lambda p: self.s.Miner(**SETTINGS).intents(DV.graphs(), r))]
        for name, error, save in routes:
            with self.subTest(route=name):
                with self.stand_in():
                    self.refused(error, text, save, "v.json")
                # rc25: every route refuses by RULES' R47 (pass B: the rebind routes too); Pass C: the verdict
                # dispatcher _require, which no product code called any more, was removed
                self.assertEqual(os.listdir("."), [])

    def test_unreadable_run_settings_and_records_are_unknown_verdicts(self):
        """The routes that reuse a run (pass B: RULES' R46/R47 through _check_rebind): an unreadable record and unreadable
        run settings, called directly with the intent routes' settings, are refused (sgpminer.Error)."""
        cases = (("record", lambda r: r.update(record=5),
                  lambda r: self.s._check_rebind(DV.graphs(), r, dict(SETTINGS), self.s._INTENT_SETTINGS)),
                 ("effective_config", lambda r: r["record"].update(effective_config=5),
                  lambda r: self.s._check_rebind(DV.graphs(), r, dict(SETTINGS), self.s._INTENT_SETTINGS)))
        for label, edit, call in cases:
            r = DV.mined()
            edit(r)
            text = "the run's setting '%s' cannot be read from the result's record" % label
            with self.subTest(unreadable=label):
                with self.assertRaises(self.s.Error) as cm:
                    call(r)
                self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)


class BuildDocumentIdentities(Case):
    """build_document derives the object ids ONCE, under the graph_contract it is given, and checks stored ids against
    exactly those ids (rule R): never checked under one contract and written under another."""

    def with_ids(self, contract):
        r = DV.mined()
        r["object_id_method"] = self.s._r.FALLBACK_METHOD
        r["object_stable_ids"] = list(object_stable_id_fallback(g, "raw", contract) for g in DV.graphs())
        return r

    def build(self, r, contract):
        with self.stand_in():
            return self.si.build_document(r, DV.graphs(), dict(SETTINGS), None, contract)

    def test_stored_ids_of_another_contract_are_refused(self):
        with self.assertRaises(self.si.InterchangeError) as cm:
            self.build(self.with_ids("GC1"), "GC2")
        self.assertTrue(str(cm.exception))  # wording not compared (RD v1.0 §0.2)

    def test_ids_are_checked_and_written_under_the_same_contract(self):
        for contract in ("GC1", "GC2"):
            with self.subTest(contract=contract):
                r = self.with_ids(contract)
                doc = self.build(r, contract)
                self.assertEqual(list(doc["universe"]["object_stable_ids"]), r["object_stable_ids"])
                self.assertEqual(doc["semantic_versions"]["graph_contract"], contract)

    def test_another_method_or_one_without_the_other_is_refused(self):
        r = self.with_ids("GC1")
        r["object_id_method"] = "adapter:s"
        with self.assertRaises(self.si.InterchangeError):
            self.build(r, "GC1")
        r = self.with_ids("GC1")
        del r["object_id_method"]
        with self.assertRaises(self.si.InterchangeError):
            self.build(r, "GC1")
        doc = self.build(DV.mined(), "GC2")                 # no stored ids: derived under the given contract
        self.assertEqual(list(doc["universe"]["object_stable_ids"]),
                         [object_stable_id_fallback(g, "raw", "GC2") for g in DV.graphs()])


if __name__ == "__main__":
    unittest.main()
