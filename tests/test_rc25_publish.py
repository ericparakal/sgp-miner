# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Unit tests of PUB, the one publication mechanism of rc25 (engine/source/python/sgpminer/_publish.py; STEP3
architecture §2.7, §2.8; registered differences E-rc25-23, E-rc25-24). No compiled engine is loaded: the module is
standard-library only and is loaded by file path; the compiled writer is a stand-in that writes a self-certifying
document by path, and the loader's content check is a stand-in of the same rule ('{' + everything after the
content_sha256 member). Temporary folders go to TMPDIR (run_tests.py makes a private one).

- replace and exclusive (link) publication succeed for both writers; the stored-file digest is returned;
- the exclusive copy fallback (link refused) publishes a copy that is read once more;
- a failure before publication leaves an existing destination untouched and removes the staged entry;
- stored-file corruption between write and verify is detected (staged file; published copy on the copy fallback;
  malformed gzip);
- a held folder renamed and replaced, or a working-folder change, during publication does not redirect it;
- a folder fsync failure after the rename or link raises DurabilityUnconfirmed (route class) and keeps the file."""
import gzip
import hashlib
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True      # the package directory stays exactly as shipped

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "engine", "source", "python", "sgpminer", "_publish.py")
_pkg = types.ModuleType("sgp_publish_pkg_under_test")   # a bare package of the source folder: PUB's `from ._loadsplit`
_pkg.__path__ = [os.path.dirname(SRC)]                    # (LOADER's one decompressor) resolves there; __init__ is not run
sys.modules[_pkg.__name__] = _pkg
P = importlib.import_module("sgp_publish_pkg_under_test._publish")

REAL_FSYNC = os.fsync


class RouteError(Exception):
    """Stands in for a route's documented class (sgpminer.Error or InterchangeError)."""


class RouteDurability(P.DurabilityUnconfirmed, RouteError):
    """Stands in for the route family's DurabilityUnconfirmed subclass."""


def document(body=b'"a":1,"b":[1,2,3]}\n'):
    """A self-certifying stand-in document: content_sha256 is the SHA-256 of '{' + everything after its member."""
    h = hashlib.sha256(b"{" + body).hexdigest()
    return b'{"content_sha256":"' + h.encode() + b'",' + body


def content_check(pieces):
    """Stand-in of the loader's L1-L2 check, streaming: the stored hash against the hash over the loaders' domain."""
    head = b""
    h = hashlib.sha256(b"{")
    prefix_len = len(b'{"content_sha256":"') + 64 + 2
    for piece in pieces:
        if len(head) < prefix_len:
            k = prefix_len - len(head)
            head += piece[:k]
            piece = piece[k:]
        h.update(piece)
    if len(head) != prefix_len or not head.startswith(b'{"content_sha256":"') or not head.endswith(b'",'):
        return False
    return head[19:83].decode() == h.hexdigest()


def flip(path):
    """Flips one byte of the file at `path` in place (the stored file changes after the write)."""
    with open(path, "r+b") as fh:
        fh.seek(len(b'{"content_sha256":"') + 70 if os.path.getsize(path) > 100 else 0)
        b = fh.read(1)
        fh.seek(-1, 1)
        fh.write(bytes([b[0] ^ 0x01]))


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


def held(folder):
    """The destination folder opened once, as the package's step 0 (sgpminer._publish.hold_parent) opens it; rc25 Fix 1: PUB's own
    unused copy (hold_parent/take_parent) was removed as dead code."""
    return os.open(folder, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0))


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.out = os.path.join(self.root, "out")
        os.mkdir(self.out)
        self.dfd = held(self.out)

    def tearDown(self):
        os.close(self.dfd)
        self._tmp.cleanup()

    ARGS = {"fail": RouteError, "unconfirmed": RouteDurability, "display": "the path"}

    def entries(self, folder=None):
        return sorted(os.listdir(folder or self.out))

    def streaming(self, name, data, exclusive, before_commit=None):
        with P.Publication(self.dfd, name, writer=P.STREAMING, exclusive=exclusive, fail=RouteError,
                           unconfirmed=RouteDurability, display=os.path.join(self.out, name)) as pub:
            view = memoryview(data)
            while view:
                view = view[os.write(pub.fd, view):]
            if before_commit:
                before_commit(pub)
            return pub.commit(hashlib.sha256(data).hexdigest())

    def compiled(self, name, data, exclusive, before_commit=None):
        gz = P.gz_flag(name)
        with P.Publication(self.dfd, name, writer=P.COMPILED, exclusive=exclusive, fail=RouteError,
                           unconfirmed=RouteDurability, display=os.path.join(self.out, name)) as pub:
            with open(pub.path, "wb") as fh:                     # the stand-in engine writer: by path
                fh.write(gzip.compress(data) if gz else data)
            if before_commit:
                before_commit(pub)
            return pub.commit(content_check)


class Success(Base):
    def test_streaming_replace_over_existing(self):
        with open(os.path.join(self.out, "r.json"), "wb") as fh:
            fh.write(b"old")
        data = document()
        got = self.streaming("r.json", data, exclusive=False)
        self.assertEqual(read(os.path.join(self.out, "r.json")), data)
        self.assertEqual(got, hashlib.sha256(data).hexdigest())   # the digest of the bytes READ BACK
        self.assertEqual(self.entries(), ["r.json"])

    def test_streaming_exclusive_link(self):
        data = document()
        self.streaming("x.json", data, exclusive=True)
        self.assertEqual(read(os.path.join(self.out, "x.json")), data)
        self.assertEqual(self.entries(), ["x.json"])

    def test_streaming_gz_name(self):
        data = gzip.compress(document())
        self.streaming("g.json.gz", data, exclusive=False)
        self.assertEqual(read(os.path.join(self.out, "g.json.gz")), data)
        self.assertEqual(self.entries(), ["g.json.gz"])

    def test_compiled_replace_and_exclusive(self):
        data = document()
        with open(os.path.join(self.out, "c.json"), "wb") as fh:
            fh.write(b"old")
        self.compiled("c.json", data, exclusive=False)
        self.compiled("e.json.gz", data, exclusive=True)
        self.assertEqual(read(os.path.join(self.out, "c.json")), data)
        self.assertEqual(gzip.decompress(read(os.path.join(self.out, "e.json.gz"))), data)
        self.assertEqual(self.entries(), ["c.json", "e.json.gz"])       # the private folders are gone

    def test_copy_fallback_publishes_a_verified_copy(self):
        data = document()
        with mock.patch.object(P.os, "link", side_effect=PermissionError(1, "links not supported")):
            got = self.streaming("cp.json", data, exclusive=True)
            self.compiled("cc.json", data, exclusive=True)
        self.assertEqual(got, hashlib.sha256(data).hexdigest())
        self.assertEqual(read(os.path.join(self.out, "cp.json")), data)
        self.assertEqual(read(os.path.join(self.out, "cc.json")), data)
        self.assertEqual(self.entries(), ["cc.json", "cp.json"])


class FailureLeavesDestination(Base):
    def setUp(self):
        super().setUp()
        self.target = os.path.join(self.out, "t.json")
        with open(self.target, "wb") as fh:
            fh.write(b"previous")

    def check_untouched(self):
        self.assertEqual(read(self.target), b"previous")
        self.assertEqual(self.entries(), ["t.json"])               # no staged entry, no private folder left

    def test_exclusive_existing_name(self):
        with self.assertRaises(FileExistsError):
            self.streaming("t.json", document(), exclusive=True)
        self.check_untouched()
        with self.assertRaises(FileExistsError):
            self.compiled("t.json", document(), exclusive=True)
        self.check_untouched()

    def test_corrupted_staged_file_raw(self):
        def corrupt(pub):                                          # Pass N (E-rc25-41): unnamed, by its descriptor
            flip(os.path.join(self.out, pub.staged) if pub.staged else "/proc/self/fd/%d" % pub.fd)
        with self.assertRaises(RouteError) as cm:
            self.streaming("t.json", document(), exclusive=False, before_commit=corrupt)
        self.assertEqual(str(cm.exception), P.STORED_MISMATCH)
        self.assertNotIsInstance(cm.exception, P.DurabilityUnconfirmed)
        self.check_untouched()

    def test_corrupted_staged_file_compiled(self):
        def corrupt(pub):
            flip(pub.path)
        with self.assertRaises(RouteError):
            self.compiled("t.json", document(), exclusive=False, before_commit=corrupt)
        self.check_untouched()

    def test_malformed_gzip_trailing_bytes(self):
        def trail(pub):
            with open(pub.path, "ab") as fh:
                fh.write(b"\x00")
        with self.assertRaises(RouteError):
            self.compiled("t.json.gz", document(), exclusive=False, before_commit=trail)
        self.assertEqual(self.entries(), ["t.json"])

    def test_truncated_gzip_compiled(self):
        def cut(pub):
            os.truncate(pub.path, os.path.getsize(pub.path) - 4)
        with self.assertRaises(RouteError):
            self.compiled("t.json.gz", document(), exclusive=False, before_commit=cut)
        self.assertEqual(self.entries(), ["t.json"])

    def test_corrupted_copy_on_fallback(self):
        real = P._copy_exclusive

        def corrupting(src_fd, dfd, name):
            fd = real(src_fd, dfd, name)
            byte = os.pread(fd, 1, 30)
            os.pwrite(fd, bytes([byte[0] ^ 0x01]), 30)
            return fd
        with mock.patch.object(P.os, "link", side_effect=PermissionError(1, "links not supported")), \
                mock.patch.object(P, "_copy_exclusive", corrupting):
            with self.assertRaises(RouteError) as cm:
                self.streaming("new.json", document(), exclusive=True)
        self.assertEqual(str(cm.exception), P.COPY_MISMATCH)
        self.check_untouched()                                      # the copy and the staged file are removed

    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_staged_name_replaced_after_the_pass(self):
        """Pass N (E-rc25-41, F09): publication binds the VERIFIED descriptor, never the staged name: an impostor put at
        the staged name after the pass is never published (before: a name check, which a later swap could pass). The
        verified file then has no name left, so it cannot be linked: refused, the destination untouched, and the
        impostor (not this save's entry) is left where it was put."""
        real = P.verify_stored
        out = self.out

        def then_replace(fd, expected, *a):                        # Pass J: (gz, keep_raw)
            digest = real(fd, expected, *a)
            private = [n for n in os.listdir(out) if n.startswith(".sgp-stage-")][0]     # the private folder
            staged = os.path.join(private, [n for n in os.listdir(os.path.join(out, private)) if n.startswith("staged-")][0])
            with open(os.path.join(out, "impostor"), "wb") as fh:
                fh.write(b"not verified")
            os.replace(os.path.join(out, "impostor"), os.path.join(out, staged))
            return digest
        with mock.patch.object(P, "verify_stored", then_replace):
            with self.assertRaises(RouteError) as cm:
                self.streaming("t.json", document(), exclusive=False)
        self.assertEqual(str(cm.exception), P.STORED_MISMATCH)
        self.assertEqual(read(self.target), b"previous")
        private = [n for n in os.listdir(out) if n.startswith(".sgp-stage-")]   # kept: it holds an entry not this save's
        self.assertEqual(len(private), 1)
        left = [os.path.join(private[0], n) for n in os.listdir(os.path.join(out, private[0]))]
        self.assertEqual([read(os.path.join(out, n)) for n in left], [b"not verified"])
        self.assertEqual(sorted(self.entries()), sorted(["t.json"] + private))
        self.assertNotIn(".partial", " ".join(self.entries() + left))

    def test_staged_fsync_failure(self):
        def fsync(fd):
            if fd != self.dfd:
                raise OSError(5, "Input/output error")
            REAL_FSYNC(fd)
        with mock.patch.object(P.os, "fsync", side_effect=fsync):
            with self.assertRaises(OSError) as cm:
                self.streaming("t.json", document(), exclusive=False)
        self.assertNotIsInstance(cm.exception, P.DurabilityUnconfirmed)
        self.check_untouched()

    def test_no_commit_and_writer_error(self):
        with P.Publication(self.dfd, "t.json", writer=P.STREAMING, exclusive=False, **self.ARGS) as pub:
            os.write(pub.fd, b"partial")
        self.check_untouched()
        with self.assertRaises(ZeroDivisionError):
            with P.Publication(self.dfd, "t.json", writer=P.COMPILED, exclusive=False, **self.ARGS) as pub:
                with open(pub.path, "wb") as fh:
                    fh.write(b"partial")
                1 / 0
        self.check_untouched()

    # Pass N (E-rc25-41): a test of the NAMED staging entry, now the fallback where an unnamed file cannot be made
    # (os.O_TMPFILE 0); the unnamed route: test_rc25_passn
    @mock.patch.object(os, "O_TMPFILE", 0)
    def test_compiled_writer_wrote_nothing(self):
        with self.assertRaises(RouteError) as cm:
            with P.Publication(self.dfd, "t.json", writer=P.COMPILED, exclusive=False, **self.ARGS) as pub:
                pub.commit(content_check)
        self.assertEqual(str(cm.exception), P.STORED_UNREADABLE)
        self.check_untouched()


class HeldFolder(Base):
    def test_folder_swapped_during_publication(self):
        data = document()
        moved = os.path.join(self.root, "moved")

        def swap(pub):
            os.rename(self.out, moved)
            os.mkdir(self.out)
        self.streaming("a.json", data, exclusive=False, before_commit=swap)
        self.assertEqual(os.listdir(self.out), [])
        self.assertEqual(read(os.path.join(moved, "a.json")), data)
        os.rmdir(self.out)
        os.rename(moved, self.out)

        def swap2(pub):
            os.rename(self.out, moved)
            os.mkdir(self.out)
        self.compiled("b.json", data, exclusive=True, before_commit=swap2)
        self.assertEqual(os.listdir(self.out), [])
        self.assertEqual(sorted(os.listdir(moved)), ["a.json", "b.json"])

    def test_cwd_change_during_publication(self):
        other = os.path.join(self.root, "other")
        os.makedirs(os.path.join(other, "out"))
        here = os.getcwd()
        try:
            os.chdir(self.root)
            dfd = held("out")                                       # a relative path, held at step 0
            try:
                with P.Publication(dfd, "w.json", writer=P.STREAMING, exclusive=True, **self.ARGS) as pub:
                    data = document()
                    os.write(pub.fd, data)
                    os.chdir(other)                                  # the working folder changes
                    pub.commit(hashlib.sha256(data).hexdigest())
            finally:
                os.close(dfd)
        finally:
            os.chdir(here)
        self.assertEqual(read(os.path.join(self.out, "w.json")), data)
        self.assertEqual(os.listdir(os.path.join(other, "out")), [])


class Durability(Base):
    def failing_folder_fsync(self, fd):
        if fd == self.dfd:
            raise OSError(5, "Input/output error")
        REAL_FSYNC(fd)

    def check(self, run, name, data):
        with mock.patch.object(P.os, "fsync", side_effect=self.failing_folder_fsync):
            with self.assertRaises(RouteError) as cm:               # the route's class still catches it
                run()
        e = cm.exception
        self.assertIsInstance(e, RouteDurability)
        self.assertIs(e.published, True)
        self.assertEqual(e.path, os.path.join(self.out, name))
        self.assertEqual(str(e), "published, durability unconfirmed: the folder of %s could not be synchronised "
                                 "(Input/output error)" % os.path.join(self.out, name))
        self.assertEqual(read(os.path.join(self.out, name)), data)  # the published file is kept
        self.assertNotIn(".partial-", " ".join(self.entries()))
        self.assertFalse([n for n in self.entries() if n.startswith(".sgp-stage-")])

    def test_replace_and_link_and_compiled(self):
        data = document()
        self.check(lambda: self.streaming("r.json", data, exclusive=False), "r.json", data)
        self.check(lambda: self.streaming("l.json", data, exclusive=True), "l.json", data)
        self.check(lambda: self.compiled("c.json", data, exclusive=False), "c.json", data)

    def test_copy_fallback(self):
        data = document()
        with mock.patch.object(P.os, "link", side_effect=PermissionError(1, "links not supported")):
            self.check(lambda: self.streaming("k.json", data, exclusive=True), "k.json", data)

    def test_finish_reports_never_swallows(self):
        with mock.patch.object(P.os, "fsync", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(P.DurabilityUnconfirmed) as cm:
                P.finish(self.dfd, "some/path", P.DurabilityUnconfirmed)
        self.assertIn("No space left on device", str(cm.exception))


class ExplicitSelection(Base):
    def test_writer_is_explicit_and_matches_the_check(self):
        with self.assertRaises(TypeError):
            P.Publication(self.dfd, "n.json", exclusive=False, **self.ARGS)
        with self.assertRaises(ValueError):
            P.Publication(self.dfd, "n.json", writer="auto", exclusive=False, **self.ARGS)
        with P.Publication(self.dfd, "n.json", writer=P.STREAMING, exclusive=False, **self.ARGS) as pub:
            with self.assertRaises(ValueError):
                pub.commit(content_check)                            # STREAMING takes the written bytes' digest
        with P.Publication(self.dfd, "n.json", writer=P.COMPILED, exclusive=False, **self.ARGS) as pub:
            with self.assertRaises(ValueError):
                pub.commit("0" * 64)                                 # COMPILED takes the loader's check
        self.assertEqual(self.entries(), [])

    def test_path_rules(self):
        self.assertTrue(P.gz_flag("a.gz"))
        self.assertFalse(P.gz_flag(".gz"))
        self.assertFalse(P.gz_flag("a.json"))


if __name__ == "__main__":
    unittest.main()
