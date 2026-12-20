# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass J (ARCH 2.8, E-rc25-24/-25): the engine writer's stored-file check (SELF) is LOADER L1-L2
only: one read of the stored bytes, decompressed for .gz (one member, nothing after it), hashed over the loaders'
domain and compared with the file's own stored content_sha256; no grammar scan. It still refuses every changed stored
byte (a flipped byte, a truncated file, a .gz with trailing bytes). The raw SHA-256 of the stored bytes is computed
only where it is compared (the streaming check, and the exclusive copy fallback). A save of a result with stored
object ids hashes them once (R46 compares the request's ids; the count is test_save_simplification_checks.Request.
test_one_derivation_of_the_object_ids). Stand-in engine only."""
import gzip
import hashlib
import importlib
import os
import sys
import tempfile
import types
import unittest
import unittest.mock as mock

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "engine", "source", "python", "sgpminer")
_pkg = types.ModuleType("sgp_passj_pkg_under_test")     # a bare package of the source folder; __init__ is not run
_pkg.__path__ = [SRC]
sys.modules[_pkg.__name__] = _pkg
P = importlib.import_module("sgp_passj_pkg_under_test._publish")
L = importlib.import_module("sgp_passj_pkg_under_test._loadsplit")
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_python_boundary as PB  # noqa: E402
import test_derived_value_rules as DV  # noqa: E402  (its fixtures: graphs, mined, SETTINGS)
setUpModule, tearDownModule = PB.module_isolation()
DATA = os.path.join(HERE, "data")
STORED = [os.path.join(DATA, "interchange_1x", "all_default_engine.json"),
          os.path.join(DATA, "interchange_1x", "first3_three_settings_engine.json.gz"),
          os.path.join(DATA, "fca_valid_concept_set_F1.json.gz")]
HEAD = len(b'{"content_sha256":"') + 64 + 2


def raw_of(path):
    with open(path, "rb") as fh:
        return fh.read()


def text_of(path):
    data = raw_of(path)
    return gzip.decompress(data) if path.endswith(".gz") else data


def corruptions(data, gz):
    """(name, stored bytes) of changed stored files: a flipped byte in the content, in the stored hash, a truncated
    file, and for .gz trailing bytes after the member."""
    out = []
    for name, at in (("content", len(data) // 2), ("stored hash", 30), ("last byte", len(data) - 1)):
        out.append((name, data[:at] + bytes([data[at] ^ 0x01]) + data[at + 1:]))
    out.append(("truncated", data[:-7]))
    if gz:
        out.append(("trailing bytes", data + b"garbage"))
        out.append(("second member", data + gzip.compress(b"x")))
    return out


class ContentCheck(unittest.TestCase):
    def test_engine_written_files_pass_in_any_pieces(self):
        for path in STORED:
            text = text_of(path)
            for step in (1, 7, HEAD - 1, HEAD, HEAD + 1, 1 << 20):
                with self.subTest(file=os.path.basename(path), step=step):
                    self.assertTrue(L.content_check(text[i:i + step] for i in range(0, len(text), step)))

    def test_every_changed_byte_is_refused(self):
        text = text_of(STORED[0])
        for at in list(range(0, len(text), max(1, len(text) // 300))) + [len(text) - 1]:
            with self.subTest(at=at):
                self.assertFalse(L.content_check(iter([text[:at] + bytes([text[at] ^ 0x01]) + text[at + 1:]])))

    def test_refused_forms(self):
        text = text_of(STORED[0])
        h = text[19:83]
        for name, bad in (("truncated", text[:-1]), ("empty", b""), ("head only", text[:HEAD]),
                          ("upper-case hash", text[:19] + h.upper() + text[83:]),
                          ("member not first", b'{"a":1,' + text[1:]), ("spaced", b'{ ' + text[1:]),
                          ("appended", text + b"\n")):
            with self.subTest(form=name):
                self.assertFalse(L.content_check(iter([bad])))

    def test_no_grammar_scan(self):
        """E-rc25-25: serialization (canonical grammar) is verified by qualification, not per save; a self-consistent
        text passes the stored-file check (the loaders still refuse it)."""
        body = b'"b" : 1.5 }'
        text = b'{"content_sha256":"' + hashlib.sha256(b"{" + body).hexdigest().encode() + b'",' + body
        self.assertTrue(L.content_check(iter([text])))
        with self.assertRaises(L.LoadRefusal):
            for _ in L.Splitter(iter([text]), 1 << 40):
                pass

    def test_a_refusal_of_the_decompressor_is_a_failed_check(self):
        def pieces():
            yield text_of(STORED[0])[:HEAD + 5]
            raise L.InvalidFile(L.INVALID)
        self.assertFalse(L.content_check(pieces()))


class VerifyStored(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self._tmp.cleanup()

    def stored(self, data):
        p = os.path.join(self._tmp.name, "s%d" % len(os.listdir(self._tmp.name)))
        with open(p, "wb") as fh:
            fh.write(data)
        return os.open(p, os.O_RDONLY)

    def test_the_raw_digest_only_where_it_is_compared(self):
        for path in STORED:
            data, gz = raw_of(path), path.endswith(".gz")
            for keep, want in ((True, hashlib.sha256(data).hexdigest()), (False, None)):
                with self.subTest(file=os.path.basename(path), keep_raw=keep):
                    fd = self.stored(data)
                    try:
                        self.assertEqual(P.verify_stored(fd, L.content_check, gz, keep), want)
                    finally:
                        os.close(fd)
            fd = self.stored(data)                                   # RAW: the raw digest is the check itself
            try:
                self.assertEqual(P.verify_stored(fd, hashlib.sha256(data).hexdigest(), False, False),
                                 hashlib.sha256(data).hexdigest())
            finally:
                os.close(fd)

    def test_a_changed_stored_file_is_refused_on_every_mode(self):
        for path in STORED:
            data, gz = raw_of(path), path.endswith(".gz")
            for name, bad in corruptions(data, gz):
                for keep in (True, False):
                    with self.subTest(file=os.path.basename(path), change=name, keep_raw=keep):
                        fd = self.stored(bad)
                        try:
                            with self.assertRaises(P._Bad):
                                P.verify_stored(fd, L.content_check, gz, keep)
                            with self.assertRaises(P._Bad):                       # RAW (streaming, copy fallback)
                                P.verify_stored(fd, hashlib.sha256(data).hexdigest(), False, keep)
                        finally:
                            os.close(fd)

    def test_commit_returns_the_digest_only_where_the_copy_fallback_needs_it(self):
        out = os.path.join(self._tmp.name, "out")
        os.mkdir(out)
        dfd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
        try:
            for exclusive in (False, True):
                for path in STORED:
                    data, name = raw_of(path), ("x%d" % exclusive) + os.path.basename(path)
                    with self.subTest(exclusive=exclusive, file=os.path.basename(path)):
                        with P.Publication(dfd, name, writer=P.COMPILED, exclusive=exclusive, fail=RuntimeError,
                                           unconfirmed=P.DurabilityUnconfirmed, display=name,
                                           staged="concept_set.json" if "concept" in name else "result.json") as pub:
                            with open(pub.path, "wb") as fh:
                                fh.write(data)
                            got = pub.commit(L.content_check)
                        self.assertEqual(got, hashlib.sha256(data).hexdigest() if exclusive else None)
                        self.assertEqual(raw_of(os.path.join(out, name)), data)
        finally:
            os.close(dfd)


class ObjectIdsOnce(PB.Base):
    DV = DV

    def test_check_run_with_the_request_ids_decides_as_before(self):
        r_ = self.s._r
        G = tuple(self.DV.graphs())
        method = r_.FALLBACK_METHOD
        good = r_.object_ids(G, method, "raw")
        for name, stored in (("equal", list(good)), ("one changed", [good[1], good[0]])):
            r = self.DV.mined()
            r["object_id_method"], r["object_stable_ids"] = method, stored
            outcomes = []
            for kw in ({}, {"ids": good}):
                try:
                    ident = r_.check_run(G, r, None, ms=False, method=method, **kw)
                    outcomes.append(("ok", ident.ids))
                except Exception as error:                            # noqa: BLE001  (the outcome is compared)
                    outcomes.append((type(error).__name__, str(error)))
            with self.subTest(stored=name):
                self.assertEqual(outcomes[0], outcomes[1])
                self.assertEqual(outcomes[0][0] == "ok", name == "equal")


class EveryRouteRefusesAChangedStoredFile(PB.Base):
    """Controls: the stored file is changed after it was written and before the check reads it (a
    flipped byte, a truncated file, and for .gz trailing bytes); every save route refuses it with its own class and
    publishes nothing. Compiled routes: R7, R8F, R8T, W0e, R4 and the exclusive engine-export path (_native_save,
    exclusive, as the command's export calls it); streaming: R1, SRS; and the exclusive copy fallback (the published
    copy changed)."""
    engine_routes = DV.Rules.engine_routes

    def setUp(self):
        super().setUp()
        self.e.FAITHFUL["fca_concept_incidence"] = lambda descs, hosts: [
            [int(all(DV.contains(p, h) for p in d)) for d in descs] for h in hosts]

    @staticmethod
    def change(kind, gz):
        def apply(path):
            with open(path, "rb") as fh:
                data = fh.read()
            if kind == "flip":
                at = len(data) // 2
                data = data[:at] + bytes([data[at] ^ 0x01]) + data[at + 1:]
            elif kind == "truncate":
                data = data[:-5]
            else:
                data = data + (b"garbage" if gz else b" ")
            with open(path, "wb") as fh:
                fh.write(data)
        return apply

    def routes(self):
        import streaming_interchange as si
        s = self.s
        out = [(n, f) for n, f in self.engine_routes() if n in ("R7", "R8", "W0e", "R4", "R1", "SRS")]
        out.append(("R8T", lambda p: s.fca.save(DV.graphs(), DV.mined(), p, intents=[[0]], **DV.SETTINGS)))
        out.append(("export", lambda p: s._native_save(s._read_save(s._R7, DV.mined(), DV.graphs(), dict(DV.SETTINGS),
                                                                    path=p), exclusive=True)))
        out.append(("copy-SRS", lambda p: si.save_result_streaming(DV.mined(), DV.graphs(), p, None, exclusive=True,
                                                                   **DV.SETTINGS)))
        return out

    def test_every_route_refuses_a_changed_stored_file(self):
        import streaming_interchange as si
        real = self.s._publish.verify_stored
        checked = set()
        for gz in ("", ".gz"):
            for kind in ("flip", "truncate", "trailing"):
                for name, save in self.routes():
                    with self.subTest(route=name, gz=gz, change=kind):
                        calls = []
                        nth = 2 if name.startswith("copy") else 1        # the copy fallback: the published copy

                        def verify(fd, *a):
                            calls.append(fd)
                            if len(calls) == nth:
                                self.change(kind, gz)(os.readlink("/proc/self/fd/%d" % fd))
                            return real(fd, *a)
                        path = "c_%s_%s%s" % (name, kind, gz and "_gz") + ".json" + gz
                        link = mock.patch.object(self.s._publish.os, "link", side_effect=PermissionError(1, "no"))
                        with mock.patch.object(self.s._publish, "verify_stored", verify), link:
                            with self.assertRaises(Exception) as cm:
                                save(path)
                        want = si.InterchangeError if name in ("R1", "SRS", "copy-SRS") else self.s.Error
                        self.assertIsInstance(cm.exception, want)
                        self.assertNotIsInstance(cm.exception, (self.s.DurabilityUnconfirmed, si.DurabilityUnconfirmed))
                        self.assertEqual(len(calls), nth, "the check was not reached")
                        self.assertFalse(os.path.lexists(path), "a changed file was published")
                        self.assertEqual([n for n in os.listdir(".") if n.startswith((".sgp-", path + ".partial"))], [])
                        checked.add(name)
        self.assertEqual(len(checked), 9)

    def test_the_same_saves_publish_without_a_change(self):
        for gz in ("", ".gz"):
            for name, save in self.routes():
                with self.subTest(route=name, gz=gz):
                    path = "ok_%s%s.json%s" % (name, gz and "_gz", gz)
                    no_link = mock.patch.object(self.s._publish.os, "link", side_effect=PermissionError(1, "no"))
                    if name not in ("export", "copy-SRS"):    # Pass N (E-rc25-41): an ordinary save needs the link
                        no_link = mock.patch.object(self.s._publish.os, "O_TMPFILE", os.O_TMPFILE)   # (no change)
                    with no_link:
                        save(path)
                    self.assertTrue(os.path.isfile(path))


if __name__ == "__main__":
    unittest.main()
