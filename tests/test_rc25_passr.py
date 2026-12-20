# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Pass R: the compiled writer's named staged file (the fallback where no unnamed file can be made; the writer writes it
by name and there is no descriptor of it before commit). Its identity is taken once, right after the writer returned
or raised (Publication.written()); only that entry is ever committed or removed. An entry at the staged name that is
not it is never removed: it is left, the private folder is kept and the entry reported by path. Stand-in writer only;
the replacement of the staged entry is simulated in a scratch folder."""
import ast
import os
import sys
import unittest
import unittest.mock as mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "lib")]
import test_rc25_publish as TP  # noqa: E402  (its bare _publish module P, Base, document())
P = TP.P
FOREIGN = TP.document(b'"a":2,"b":[4,5,6]}\n')    # a complete, self-certifying file another process wrote


class WriterFailed(Exception):
    pass


class NamedStaging(TP.Base):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(P, "stage_unnamed", lambda dfd: None)    # the named fallback
        patch.start()
        self.addCleanup(patch.stop)

    def private(self):
        found = [n for n in os.listdir(self.out) if n.startswith(".sgp-stage-")]
        return found[0] if found else None

    def save(self, after_written=None, fail=False):
        """A compiled save whose stand-in writer writes the document by name; `after_written(pub)` runs after
        pub.written(), as the package's call site does it (try/finally around the writer)."""
        with P.Publication(self.dfd, "t.json", writer=P.COMPILED, exclusive=True, fail=TP.RouteError,
                           unconfirmed=TP.RouteDurability, display=os.path.join(self.out, "t.json")) as pub:
            try:
                with open(pub.path, "wb") as fh:
                    fh.write(TP.document())
                if fail:
                    raise WriterFailed()
            finally:
                pub.written()
            if after_written:
                after_written(pub)
            return pub.commit(TP.content_check)

    def substitute(self, pub):
        TP_put(pub.sfd, pub.staged, FOREIGN)

    def test_an_undisturbed_save_publishes_and_leaves_nothing(self):
        self.save()
        self.assertEqual(TP.read(os.path.join(self.out, "t.json")), TP.document())
        self.assertEqual(os.listdir(self.out), ["t.json"])

    def test_a_failed_writer_leaves_no_file_of_its_own(self):
        with self.assertRaises(WriterFailed):
            self.save(fail=True)
        self.assertEqual(os.listdir(self.out), [])

    def test_an_entry_put_in_place_after_a_failed_writer_is_left_and_reported(self):
        def fail_after_substitution(pub):
            self.substitute(pub)
            raise WriterFailed()
        with self.assertRaises(WriterFailed) as caught:
            self.save(after_written=fail_after_substitution)
        folder = self.private()
        self.assertIsNotNone(folder, "the private folder holding the other entry was removed")
        self.assertEqual(TP.read(os.path.join(self.out, folder, "result.json")), FOREIGN)
        notes = " ".join(getattr(caught.exception, "__notes__", []))
        self.assertIn(os.path.join(folder, "result.json"), notes)
        self.assertNotIn("t.json", os.listdir(self.out))

    def test_an_entry_put_in_place_before_commit_is_never_published_or_removed(self):
        with self.assertRaises(TP.RouteError) as caught:
            self.save(after_written=self.substitute)
        self.assertEqual(caught.exception.args[0], P.STORED_MISMATCH)
        self.assertNotIn("t.json", os.listdir(self.out))
        folder = self.private()
        self.assertIsNotNone(folder)
        self.assertEqual(TP.read(os.path.join(self.out, folder, "result.json")), FOREIGN)

    def test_a_writer_that_made_no_file_leaves_nothing(self):
        with self.assertRaises(WriterFailed):
            with P.Publication(self.dfd, "t.json", writer=P.COMPILED, exclusive=True, fail=TP.RouteError,
                               unconfirmed=TP.RouteDurability, display=os.path.join(self.out, "t.json")) as pub:
                try:
                    raise WriterFailed()
                finally:
                    pub.written()
        self.assertEqual(os.listdir(self.out), [])


def TP_put(dfd, name, data):
    fd = os.open(".put", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=dfd)
    os.write(fd, data)
    os.close(fd)
    os.replace(".put", name, src_dir_fd=dfd, dst_dir_fd=dfd)


class CallSite(unittest.TestCase):
    """The package calls written() in a finally right after the compiled writer, in both package copies."""
    def test_written_follows_the_writer_in_a_finally(self):
        root = os.path.dirname(HERE)
        for copy in ("engine/prebuilt/sgpminer", "engine/source/python/sgpminer"):
            with self.subTest(copy=copy):
                with open(os.path.join(root, copy, "__init__.py"), encoding="utf-8") as fh:
                    tree = ast.parse(fh.read())
                found = 0
                for node in ast.walk(tree):
                    if isinstance(node, ast.Try) and any("write(pub.path)" in ast.unparse(s) for s in node.body):
                        found += any(ast.unparse(s) == "pub.written()" for s in node.finalbody)
                self.assertEqual(found, 1)


if __name__ == "__main__":
    unittest.main()
